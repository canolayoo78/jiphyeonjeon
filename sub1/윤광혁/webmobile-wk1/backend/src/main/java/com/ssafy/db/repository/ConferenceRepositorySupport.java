/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  com.querydsl.core.BooleanBuilder
 *  com.querydsl.core.types.EntityPath
 *  com.querydsl.core.types.Expression
 *  com.querydsl.core.types.Order
 *  com.querydsl.core.types.OrderSpecifier
 *  com.querydsl.core.types.Predicate
 *  com.querydsl.jpa.impl.JPAQuery
 *  com.querydsl.jpa.impl.JPAQueryFactory
 *  org.springframework.beans.factory.annotation.Autowired
 *  org.springframework.stereotype.Repository
 */
package com.ssafy.db.repository;

import com.querydsl.core.BooleanBuilder;
import com.querydsl.core.types.EntityPath;
import com.querydsl.core.types.Expression;
import com.querydsl.core.types.Order;
import com.querydsl.core.types.OrderSpecifier;
import com.querydsl.core.types.Predicate;
import com.querydsl.jpa.impl.JPAQuery;
import com.querydsl.jpa.impl.JPAQueryFactory;
import com.ssafy.db.entity.Conference;
import com.ssafy.db.entity.QConference;
import java.util.List;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Repository;

@Repository
public class ConferenceRepositorySupport {
    @Autowired
    private JPAQueryFactory jpaQueryFactory;
    private final QConference qConference = QConference.conference;

    public List<Conference> findConferenceList(String keyword, String sort) {
        BooleanBuilder builder = new BooleanBuilder();
        if (keyword != null && !keyword.isBlank()) {
            builder.and((Predicate)this.qConference.title.containsIgnoreCase(keyword).or((Predicate)this.qConference.description.containsIgnoreCase(keyword)));
        }
        OrderSpecifier orderSpecifier = "title".equalsIgnoreCase(sort) ? new OrderSpecifier(Order.ASC, (Expression)this.qConference.title) : new OrderSpecifier(Order.DESC, this.qConference.id);
        return ((JPAQuery)((JPAQuery)this.jpaQueryFactory.selectFrom((EntityPath)this.qConference).where((Predicate)builder)).orderBy(orderSpecifier)).fetch();
    }

    public Conference findConferenceById(Long conferenceId) {
        return (Conference)((JPAQuery)this.jpaQueryFactory.selectFrom((EntityPath)this.qConference).where((Predicate)this.qConference.id.eq(conferenceId))).fetchOne();
    }
}

