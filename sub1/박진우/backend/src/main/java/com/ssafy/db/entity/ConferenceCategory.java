package com.ssafy.db.entity;

import javax.persistence.Column;
import javax.persistence.Entity;

import lombok.Getter;
import lombok.Setter;

@Entity
@Getter
@Setter
public class ConferenceCategory extends BaseEntity {
    @Column(nullable = false, length = 30)
    private String name;
}
