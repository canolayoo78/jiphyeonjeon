/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  com.querydsl.core.types.EntityPath
 *  com.querydsl.core.types.Predicate
 *  com.querydsl.jpa.impl.JPAQuery
 *  com.querydsl.jpa.impl.JPAQueryFactory
 *  org.springframework.beans.factory.annotation.Autowired
 *  org.springframework.stereotype.Repository
 */
package com.ssafy.db.repository;

import com.querydsl.core.types.EntityPath;
import com.querydsl.core.types.Predicate;
import com.querydsl.jpa.impl.JPAQuery;
import com.querydsl.jpa.impl.JPAQueryFactory;
import com.ssafy.db.entity.ConferenceCategory;
import com.ssafy.db.entity.QConferenceCategory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Repository;

@Repository
public class ConferenceCategoryRepositorySupport {
    @Autowired
    private JPAQueryFactory jpaQueryFactory;
    private final QConferenceCategory qConferenceCategory = QConferenceCategory.conferenceCategory;

    public ConferenceCategory findCategoryById(Long categoryId) {
        return (ConferenceCategory)((JPAQuery)this.jpaQueryFactory.selectFrom((EntityPath)this.qConferenceCategory).where((Predicate)this.qConferenceCategory.id.eq(categoryId))).fetchOne();
    }
}

