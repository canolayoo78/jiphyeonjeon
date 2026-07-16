package com.ssafy.db.entity;

import javax.persistence.Column;
import javax.persistence.Entity;
import javax.persistence.Table;

import lombok.Getter;
import lombok.Setter;

@Entity
@Getter
@Setter
@Table(name = "user_conference")
public class UserConference extends BaseEntity {
    @Column(name = "conference_id", nullable = false)
    private Long conferenceId;

    @Column(name = "user_id", nullable = false)
    private Long userId;
}
